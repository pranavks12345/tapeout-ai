module fifo(
    input clk, rst,
    input wr_en, rd_en,
    input [7:0] data_in,
    output [7:0] data_out,
    output full, empty
);
    reg [7:0] mem [0:15];
    reg [3:0] wr_ptr, rd_ptr;
    
    assign full = (wr_ptr == rd_ptr);   // Wrong full logic
    assign empty = (wr_ptr == rd_ptr);  // Wrong empty logic
    assign data_out = mem[rd_ptr];      // Missing reg
    
    always @(posedge clk) begin
        if (wr_en) begin
            mem[wr_ptr] = data_in;      // Blocking assignment
            wr_ptr = wr_ptr + 1;        // Blocking assignment
        end
    end
endmodule

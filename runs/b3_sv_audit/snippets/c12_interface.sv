interface bus_if;
    logic        valid;
    logic [7:0]  data;
    modport tx (output valid, output data);
    modport rx (input  valid, input  data);
endinterface

module c12_producer (bus_if.tx b);
    assign b.valid = 1'b1;
    assign b.data  = 8'hA5;
endmodule

module c12_consumer (bus_if.rx b, output logic [7:0] q);
    assign q = b.valid ? b.data : 8'h00;
endmodule

module c12_interface (output logic [7:0] q);
    bus_if u_bus();
    c12_producer u_p (.b(u_bus));
    c12_consumer u_c (.b(u_bus), .q(q));
endmodule
